package com.mes.acceptance;
import com.mes.domain.facility.entity.Facility;
import com.mes.domain.facility.repository.FacilityRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.data.redis.connection.RedisConnectionFactory;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.context.WebApplicationContext;
import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
@SpringBootTest(properties = {"management.health.redis.enabled=false", "spring.autoconfigure.exclude=org.springframework.boot.data.redis.autoconfigure.DataRedisReactiveAutoConfiguration"})
@Transactional
class FacilityModelAcceptanceTest {
 @MockitoBean RedisConnectionFactory redis;
 @Autowired WebApplicationContext context;
 @Autowired FacilityRepository facilities;
 @Autowired org.springframework.jdbc.core.JdbcTemplate jdbc;
 MockMvc mvc;
 @BeforeEach void setup() { jdbc.execute("CREATE DOMAIN IF NOT EXISTS UNSIGNED AS BIGINT"); mvc = MockMvcBuilders.webAppContextSetup(context).build(); }
 String search(String keyword) throws Exception {
  return mvc.perform(post("/api/facility/list").contentType(MediaType.APPLICATION_JSON).content("{\"keyword\":\""+keyword+"\"}"))
   .andExpect(org.springframework.test.web.servlet.result.MockMvcResultMatchers.status().isOk()).andReturn().getResponse().getContentAsString();
 }
 @Test void findsPartialModel() throws Exception {
  facilities.saveAndFlush(Facility.builder().manageNo("FA-TEST-1").facilityName("test press").modelNm("XR-UNIQUE-920").lineNm("P1").useYn(true).build());
  facilities.saveAndFlush(Facility.builder().manageNo("FA-TEST-2").facilityName("test mill").modelNm("OTHER-200").lineNm("P2").useYn(true).build());
  assertThat(search("UNIQUE")).contains("FA-TEST-1").doesNotContain("FA-TEST-2");
 }
 @Test void stillFindsByName() throws Exception {
  facilities.saveAndFlush(Facility.builder().manageNo("FA-TEST-3").facilityName("needlemachine").lineNm("P1").useYn(true).build());
  assertThat(search("needle")).contains("FA-TEST-3");
 }
}
